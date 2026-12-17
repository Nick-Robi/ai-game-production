// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-25-fluorescent-dye
// Fluorescent dye
// Distance inside the ellipsoid behind the sample along the incoming pump.
float illuminatedPath(vec3 q, vec3 scaledDirection) {
    float a = dot(scaledDirection, scaledDirection), b = dot(q, scaledDirection);
    float h = b * b + a * (1. - dot(q, q));
    if (h <= 0.)
        return 0.;
    float root = sqrt(h);
    return clamp((b + root) / a, 0., 2. * root / a);
}
vec3 experiment(vec2 uv) {
    float excitation = .5 + .5 * cos(.67 * uTime);
    float tilt = .16 * sin(.49 * uTime);

    vec3 axis = normalize(vec3(1., tilt, 0.)), axes = vec3(.75, .73, .54);
    vec3 scaled = axis / axes;
    float beam = bell((uv.y - tilt * uv.x) * axis.x, .070);
    float chord = sqrt(max(0., 1. - dot(uv / axes.xy, uv / axes.xy))) * axes.z;
    int steps = uReference != 0 ? 64 : 32;
    float ds = 2. * chord / float(steps), T = 1.;
    vec3 emitted = vec3(0.);
    for (int j = 0; j < steps; j++) {
        vec3 q = vec3(uv, chord - (float(j) + .5) * ds) / axes;
        float entry = illuminatedPath(q, scaled);
        float pump = excitation * beam * exp(-2.8 * entry);
        emitted += T * segmentWeight(vec3(.52), ds) * vec3(.12, 2.6, .48) * 2.8 * pump;
        T *= exp(-.52 * ds);
    }
    // Transmitted pump at z=0, including the path beyond the exit wall.
    vec3 central = vec3(uv, 0.) / axes;
    float path = illuminatedPath(central, scaled);
    vec3 transmitted = excitation * beam * vec3(.025, .10, 1.65) * exp(-2.8 * path);
    return vec3(.006, .009, .024) + vec3(.025, .05, .10) * (1. - T) + emitted + transmitted;
}
