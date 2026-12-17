// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-28-off-axis-strobe
// Off axis strobe
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 384 : 192;
    vec3 ray = normalize(vec3(.55 * uv, -1.)), lamp = vec3(.90 * sin(.64 * uTime), .12, 0.);
    vec3 axis = normalize(vec3(0., 0., -2.7) - lamp), L = vec3(.003, .013, .022);
    for (int j = 0; j < steps; j++) {
        float t = .10 + (float(j) + .5) * 3. / float(steps);
        vec3 p = t * ray, v = p - lamp;
        float s = length(v), cone = smoothstep(.965, .993, dot(axis, v / s));
        vec3 cell = p * 18.;
        vec3 id = floor(cell);
        vec3 center = .25 + .5 * vec3(lattice(id + 11.), lattice(id + 23.), lattice(id + 47.));
        vec3 f = fract(cell) - center;
        float mote = exp(-55. * dot(f, f)) * smoothstep(.80, .99, lattice(id));
        L += vec3(.73, .88, 1.) * (.018 + .027 * grain(2.7 * p) + 12. * mote) * cone *
             exp(-.70 * (s + t)) / (.08 + s * s) * 3. / float(steps);
    }
    // An amber marker at the convergence distance fixes the aim as the strobe moves.
    float distanceToTarget = -2.7 / ray.z;
    vec3 target = distanceToTarget * ray;
    vec2 q = target.xy;
    float ring = bell(length(q) - .37, .027);
    vec3 delta = target - lamp;
    float range = length(delta);
    float lit = smoothstep(.965, .993, dot(axis, delta / range));
    return 2.4 * L + vec3(.85, .61, .34) * ring * lit * exp(-.26 * (range + distanceToTarget));
}
