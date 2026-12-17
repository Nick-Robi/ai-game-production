// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-08-dust-devil
// Dust Devil
const float anisotropy = 0.35;
const vec3 albedo = vec3(0.89, 0.59, 0.32), ambient = vec3(0.16, 0.105, 0.065);
const vec3 skyLow = vec3(0.0768, 0.0504, 0.0312), skyHigh = vec3(0.128, 0.084, 0.052);
float density(vec3 p) {
    float h = clamp((p.y + 1.) / 2.2, 0., 1.);
    vec2 q = p.xz - vec2(.32 * sin(4. * h), .12 * h);
    float r = length(q), a = atan(q.y, q.x + .00001);
    float shell = .12 + .33 * h + .045 * sin(3. * a - 11. * h + uTime);
    float swept = gaussianProfile((p.y + .85) / .15) * gaussianProfile((r - .37) / .36);
    float helix = .68 + .32 * cos(2. * a - 14. * h + .8 * uTime);
    return .92 * swept + 5. * helix * gaussianProfile((r - shell) / (.05 + .09 * h)) *
                             (.23 + .77 * billow(5. * p - vec3(0, .3 * uTime, 0)));
}
Lamp lighting(vec3 p) {
    return distant(vec3(-.8, .6, -.2), vec3(16., 12., 8.));
}

vec3 domainExtent() {
    return vec3(1.8, 1.32, 1.25);
}
