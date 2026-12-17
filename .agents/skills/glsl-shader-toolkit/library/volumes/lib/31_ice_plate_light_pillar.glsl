// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-31-ice-plate-light-pillar
// Ice plate light pillar
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 192 : 96;
    vec3 eye = vec3(.8 * sin(.39 * uTime), .28, 0.), lamp = vec3(0., .18, -3.);
    vec3 ray = normalize(vec3(.43 * uv.x, .43 * uv.y + .13, -1.));
    vec3 L = vec3(.004, .008, .024);
    float ds = 3.3 / float(steps);
    for (int j = 0; j < steps; j++) {
        float t = .3 + (float(j) + .5) * ds;
        vec3 p = eye + t * ray, v = lamp - p;
        if (p.y < lamp.y || p.z < lamp.z)
            continue;
        vec3 bisector = normalize(normalize(v) - ray);
        float tilt = acos(clamp(abs(bisector.y), 0., 1.));
        float layer =
            .27 + .85 * bell(p.y - .57 - .08 * sin(2. * p.x), .19) + .42 * bell(p.y - 1.18, .14);
        L +=
            layer * ds * vec3(6., 2.8, .94) * bell(tilt, .065) * exp(-.5 * p.y) / (.04 + dot(v, v));
    }
    float miss = length(cross(normalize(lamp - eye), ray));
    return L + vec3(5., 2.4, .8) * bell(miss, .009);
}
