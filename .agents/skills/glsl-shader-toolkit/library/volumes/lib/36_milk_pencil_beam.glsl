// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-36-milk-pencil-beam
// Milk pencil beam
// Surface radiant exitance from the dipole diffusion approximation.
// Coefficients are illustrative reduced scattering and absorption in inverse scene units.
vec3 diffusion(float r, vec3 reduced, vec3 absorption) {
    vec3 st = reduced + absorption, D = 1. / (3. * st), tr = sqrt(absorption / D);
    vec3 zr = 1. / st, zv = zr + 4. * 1.8 * D;
    vec3 dr = sqrt(r * r + zr * zr), dv = sqrt(r * r + zv * zv);
    return (reduced / st) / (4. * pi) *
           (zr * (1. + tr * dr) * exp(-tr * dr) / (dr * dr * dr) +
            zv * (1. + tr * dv) * exp(-tr * dv) / (dv * dv * dv));
}
vec3 experiment(vec2 uv) {
    float radius = length(uv / vec2(1., .74));
    vec2 entry = vec2(.38 * sin(.60 * uTime), .06);
    float dist = length((uv - entry) / vec2(1., .74));
    float concentration = 1. + .45 * sin(.48 * uTime);
    vec3 profile = vec3(0.);
    for (int j = 0; j < 12; j++) {
        float phi = 2.39996323 * float(j), radius = .035 * sqrt((float(j) + .5) / 12.);
        vec2 offset = radius * vec2(cos(phi), sin(phi));
        float r = length((uv - entry) / vec2(1., .74) - offset);
        profile += diffusion(r, concentration * vec3(7., 9., 12.), vec3(.10, .19, .34)) / 12.;
    }
    vec3 dish = mix(vec3(.025, .046, .060), vec3(.45, .56, .60), bell(radius - .98, .013));
    vec3 milk = vec3(.065, .080, .093) + .44 * profile + vec3(2.) * bell(dist, .017);
    return mix(dish, milk, 1. - smoothstep(.94, .95, radius));
}
