// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-22-two-deck-lidar
// Two deck lidar
float backscatter(float z) {
    return .85 * bell(z - 1.2, .14) + .7 * bell(z - (2.7 + .32 * sin(.5 * uTime)), .23);
}
float returned(float z) {
    float tau = 0.;
    for (int j = 0; j < 32; j++)
        tau += backscatter(z * (float(j) + .5) / 32.) * z / 32.;
    return backscatter(z) * exp(-2. * tau) / max(.25, z * z);
}
vec3 experiment(vec2 uv) {
    float z = (uv.y + 1.) * 2.;
    float pulse = mod(.65 * uTime, 4.);
    if (uv.x < 0.) {
        float cloud = backscatter(z) * (.35 + .85 * billow(vec3(uv.x * 6., z * 3., 1.)));
        float beam = bell(uv.x + .61, .014) * (.10 + 2.8 * bell(z - pulse, .11));
        return vec3(.007, .017, .038) + cloud * vec3(.35, .47, .61) + beam * vec3(.13, 2., .82);
    }
    // Vertical coordinate spans round-trip times [0,8] in units with c=1.
    float signal = 0., norm = 0.;
    for (int tap = -3; tap <= 3; tap++) {
        float offset = .033 * float(tap), weight = bell(offset, .065);
        signal += weight * returned(max(0., z + offset));
        norm += weight;
    }
    float x = .12 + 1.65 * signal / norm;
    float trace = bell(uv.x - x, .014);
    return vec3(.006, .018, .026) + vec3(.20, 1.7, 1.) * trace +
           vec3(.07, .21, .18) * bell(z - pulse, .018);
}
