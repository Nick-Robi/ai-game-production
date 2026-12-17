// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-39-zodiacal-dust-disk
// Zodiacal dust disk
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 192 : 96;
    // Observer inside the disk at 1 AU. Keep the solar volume outside the integral.
    float roll = .43 + .25 * sin(.43 * uTime);
    vec2 v = mat2(cos(roll), sin(roll), -sin(roll), cos(roll)) * uv;
    vec3 observer = vec3(1., 0., 0.), ray = normalize(vec3(-1., v.y * .65, v.x * .57 + .68));
    float L = 0., ds = 4. / float(steps);
    for (int j = 0; j < steps; j++) {
        vec3 p = observer + ds * (float(j) + .5) * ray;
        float r = max(.12, length(p));
        float density = exp(-abs(p.y) / (.085 * r)) * pow(r, -1.3) * smoothstep(.15, .35, r);
        L += density * phaseHG(dot(ray, -p / r), .39) * ds / (r * r);
    }
    return nightSky(v) + L * vec3(.70, .53, .37);
}
