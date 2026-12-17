// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-24-pulsating-dust-cavity
// Pulsating dust cavity
vec3 experiment(vec2 uv) {
    int steps = uReference != 0 ? 160 : 80;
    vec3 L = vec3(0.);
    float trans = 1., starT = 1.;
    float ds = 2.4 / float(steps);
    for (int j = 0; j < steps; j++) {
        float z = 1.2 - (float(j) + .5) * ds;
        vec3 p = vec3(uv, z);
        float r = length(p);
        float wall = bell(r - .77 - .10 * billow(4. * p), .065);
        float delay = r - z;
        float pulse = .05 + pow(.5 + .5 * cos(5. * (uTime - delay)), 6.);
        L += trans * ds * wall * pulse * (.4 + 1.6 * billow(8. * p)) *
             mix(vec3(2.7, .72, .24), vec3(.4, .95, 2.3), smoothstep(-.25, .25, z));
        trans *= exp(-1.4 * wall * ds);
        if (z > 0.)
            starT = trans;
    }
    return L + trans * nightSky(uv) +
           starT * vec3(3., 2., 1.) * bell(length(uv), .023) *
               (.08 + .92 * pow(.5 + .5 * cos(5. * uTime), 6.));
}
