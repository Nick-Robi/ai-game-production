// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-23-range-gated-fog
// Range gated fog
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 96 : 48;
    float gate = 3.99 + 1.36 * sin(.78 * uTime - 2.14);
    vec3 ray = normalize(vec3(.44 * uv, -1.)), L = vec3(0.);
    float target = 9.;
    vec3 paint = vec3(0.);
    for (int j = 0; j < 2; j++) {
        float z = 1.35 + 1.23 * float(j), t = -z / ray.z;
        vec2 q = t * ray.xy - vec2(j == 0 ? -.32 : .55, 0.);
        bool inside = j == 0 ? max(abs(q.x) / .23, abs(q.y) / .30) < 1. : length(q) < .29;
        if (inside && t < target) {
            target = t;
            paint = mix(vec3(.8, .24, .055), vec3(.15, .80, .90), float(j)) *
                    (.40 + .60 * smoothstep(.012, .030, min(abs(q.x), abs(q.y))));
        }
    }
    float ds = min(target, 3.2) / float(steps);
    for (int j = 0; j < steps; j++) {
        float t = ds * (float(j) + .5);
        L += ds * (.58 + .85 * billow(4. * t * ray + vec3(0., .08 * uTime, 0.))) *
             vec3(.16, .29, .36) * exp(-.55 * t) * bell(2. * t - gate, .54);
    }
    return L + paint * 4. * exp(-.55 * target) * bell(2. * target - gate, .54);
}
