// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-32-lunar-corona
// Lunar corona
// J1 power series near the origin and its oscillatory asymptote farther out.
float airy(float x) {
    if (x < .001)
        return 1.;
    float amplitude;
    if (x < 7.) {
        float term = 1.;
        amplitude = term;
        for (int k = 1; k <= 16; k++) {
            term *= -.25 * x * x / (float(k) * float(k + 1));
            amplitude += term;
        }
    } else {
        float phase = x - .75 * pi;
        amplitude = 2. / x * sqrt(2. / (pi * x)) *
                    (cos(phase) * (1. + 15. / (128. * x * x)) - .375 * sin(phase) / x);
    }
    return amplitude * amplitude;
}
vec3 experiment(vec2 uv) {
    vec2 slope = .105 * (uv - vec2(.03, .08));
    float angle = scatteringAngle(slope);
    float radius = 9. + 3. * sin(.54 * uTime), spread = .05 + .085 * (1. - cos(.32 * uTime));
    vec3 L = vec3(0.);
    vec3 wavelengths = wavelengthMicrons();
    for (int j = 0; j < 5; j++) {
        float a = radius * (1. + spread * float(j - 2));
        for (int k = 0; k < 5; k++) {
            float theta = diskSampleAngle(slope, k, .00445);
            vec3 x = (2. * pi * a * sin(theta)) / wavelengths;
            L += vec3(airy(x.r), airy(x.g), airy(x.b)) / 25.;
        }
    }
    float cloud = .23 + .80 * billow(vec3(3. * uv, .065 * uTime));
    return nightSky(uv) * .5 + cloud * (vec3(.031, .040, .069) + 15. * L) +
           vec3(5., 4.9, 4.5) * (1. - smoothstep(.0042, .0047, angle));
}
