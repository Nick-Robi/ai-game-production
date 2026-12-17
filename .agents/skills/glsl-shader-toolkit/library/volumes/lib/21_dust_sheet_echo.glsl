// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-21-dust-sheet-echo
// Dust sheet echo
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 96 : 48;
    vec3 L = nightSky(uv);
    float age = .05 + mod(.18 * uTime, .91);
    // Distant observer along +Z. Delay is (star-to-dust distance minus z)/c, c=1.
    for (int j = 0; j < steps; j++) {
        float z = .18 + .20 * (float(j) + .5) / float(steps) + .13 * uv.x;
        vec3 p = vec3(uv, z);
        float delay = length(p) - z;
        float filament = bell(uv.y - .27 * sin(4.8 * uv.x + 2. * z) + .09 * sin(13. * uv.x), .095);
        float dust =
            .9 * filament + .12 + 1.7 * sq(billow(5. * p) + .18 * sin(12. * uv.y + 3. * uv.x));
        L += dust * bell(age - delay, .044) * vec3(.54, .80, 1.30) * phaseHG(z / length(p), .28) *
             (4. * pi) / (float(steps) * dot(p, p));
    }
    return L + vec3(2., 1.5, 1.) * bell(length(uv), .012) * exp(-2. * age);
}
