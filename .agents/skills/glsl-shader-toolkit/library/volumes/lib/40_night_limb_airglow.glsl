// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-40-night-limb-airglow
// Night limb airglow
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 144 : 72;
    vec3 center = vec3(0., -2.93, 0.), eye = vec3(0., .12, 4.);
    vec3 ray = normalize(vec3(.59 * uv.x, .42 * uv.y - .29, -1.));
    vec3 q = eye - center;
    float b = dot(q, ray), c = dot(q, q), planet = 3.;
    float outer = b * b - c + sq(planet + .22);
    if (outer <= 0.)
        return nightSky(uv);
    float lo = max(0., -b - sqrt(outer)), hi = -b + sqrt(outer), rock = b * b - c + planet * planet;
    bool ground = rock > 0. && -b - sqrt(max(0., rock)) > 0.;
    if (ground)
        hi = min(hi, -b - sqrt(rock));
    vec3 L = vec3(0.);
    float ds = max(0., hi - lo) / float(steps);
    for (int j = 0; j < steps; j++) {
        vec3 p = q + ray * (lo + (float(j) + .5) * ds);
        float h = length(p) - planet;
        float longitude = atan(p.x, p.z);
        float altitudeShift = .005 * sin(8. * longitude + 4. * p.z - .42 * uTime);
        float wave = .76 + .24 * sin(12. * atan(p.x, p.z) + 6. * p.z - .55 * uTime);
        L += ds * wave *
             (vec3(.11, 1.7, .46) * bell(h - .065 - altitudeShift, .014) +
              vec3(.93, .11, .08) * bell(h - .122 - .5 * altitudeShift, .026));
    }
    return L + (ground ? vec3(.003, .008, .013) : nightSky(uv));
}
