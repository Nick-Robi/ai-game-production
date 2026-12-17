// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-38-nebula-pair
// Nebula pair
float dustDensity(vec3 p) {
    vec3 q = p - vec3(-.42, -.05, 0.);
    float lane = bell(q.y + .14 * sin(5. * q.x + 2. * q.z), .095);
    return (.20 + 2. * sq(billow(4.6 * p)) + .85 * lane) * exp(-3.4 * dot(q, q));
}
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 128 : 64;
    vec3 star = vec3(.28, .12, .04), L = vec3(0.), T = vec3(1.);
    float shear = .05 * sin(.36 * uTime);
    vec3 starT = vec3(1.);
    float dz = 2. / float(steps), ds = dz * sqrt(1. + shear * shear);
    for (int j = 0; j < steps; j++) {
        vec3 p = vec3(uv, 1. - dz * (float(j) + .5));
        p.x += shear * p.z;
        float clump = .2 + 2. * sq(billow(4.6 * p));
        float dust = dustDensity(p);
        float r = length(p - star);
        float ion = clump * bell(r - .51, .16);
        vec3 k = dust * vec3(.85, 1.25, 1.9);
        int lightSteps = uReference != 0 ? 12 : 6;
        float column = 0.;
        for (int k = 0; k < lightSteps; k++)
            column += dustDensity(mix(p, star, (float(k) + .5) / float(lightSteps)));
        vec3 direct = exp(-vec3(.85, 1.25, 1.9) * column * r / float(lightSteps));
        vec3 reflected = direct * dust * vec3(.12, .43, 1.35) / (.13 + r * r);
        vec3 emitted = ion * vec3(2.2, .13, .30);
        vec3 source = uDebug == 2 ? reflected : (uDebug == 3 ? emitted : reflected + emitted);
        L += T * segmentWeight(k, ds) * source;
        if (p.z + .5 * dz > star.z)
            starT = T * exp(-k * ds * clamp((p.z + .5 * dz - star.z) / dz, 0., 1.));
        T *= exp(-k * ds);
    }
    vec2 starUV = star.xy - vec2(shear * star.z, 0.);
    vec3 background = T * nightSky(uv) + starT * vec3(6., 5., 4.) * bell(length(uv - starUV), .012);
    return L + (uDebug == 0 ? background : vec3(0.));
}
