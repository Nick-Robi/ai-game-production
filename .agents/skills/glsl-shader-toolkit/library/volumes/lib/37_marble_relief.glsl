// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-37-marble-relief
// Marble relief
float thickness(vec2 q) {
    float wedge = .22 + .42 * (clamp(q.x, -1., 1.) + 1.);
    float ridge = .32 * bell(q.y - .22 * sin(3.8 * q.x), .065);
    return wedge + ridge;
}
vec3 experiment(vec2 uv) {
    vec2 q = uv / vec2(1.08, .71);
    if (max(abs(q.x), abs(q.y)) > 1. || abs(q.x) + abs(q.y) > 1.91)
        return vec3(.016, .026, .035);
    vec3 L = vec3(0.);
    float total = 0.;
    for (int j = 0; j < 64; j++) {
        float radius = .20 * sqrt((float(j) + .5) / 64.);
        float phi = 2.39996323 * float(j);
        vec2 p = q + radius * vec2(cos(phi), sin(phi));
        float w = exp(-radius / .062);
        total += w;
        if (max(abs(p.x), abs(p.y)) > 1. || abs(p.x) + abs(p.y) > 1.91)
            continue;
        float vein = bell(sin(9. * p.y + 3.2 * p.x + 2.4 * billow(vec3(p * 4., 0.))), .15);
        vec3 k = vec3(1.3, 2.2, 3.6) + vein * vec3(1.6, 1.1, .63);
        float lamp = .25 + 2.7 * exp(-3. * dot(p - vec2(.56 * sin(.48 * uTime), .03),
                                               p - vec2(.56 * sin(.48 * uTime), .03)));
        L += w * lamp * exp(-thickness(p) * k);
    }
    // Raking fill reveals the carved surface independently of transmitted light.
    vec2 e = vec2(.002, 0.);
    vec3 n = normalize(vec3(-(thickness(q + e.xy) - thickness(q - e.xy)) / .004,
                            -(thickness(q + e.yx) - thickness(q - e.yx)) / .004, 1.));
    float fill = max(0., dot(n, normalize(vec3(-.72, .60, .26))));
    return vec3(.016, .019, .021) + fill * vec3(.12, .14, .16) + L / total;
}
