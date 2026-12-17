// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-19-shock-cells
// A damped train of alternating compression cells modulates the emission in a model jet.
const int sourceCount = 0;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float x = p.x + 1.24;
    float support = smoothstep(-.06, .04, x) * (1. - smoothstep(2.1, 2.78, x));
    float phase = 15. * x - .5 * sin(.9 * uTime);
    float radius = .11 + .045 * x + .075 * (.5 + .5 * cos(phase)) * exp(-.40 * max(x, 0.));
    float r = length(p.yz - vec2(.05 + .018 * x * x, 0.));
    float core = gaussianProfile(r / max(.03, radius)) * support;
    float coneRadius = .023 + .145 * abs(fract(phase / 6.2831853) - .5) * 2.;
    float diamonds = gaussianProfile((r - coneRadius) / .033) * exp(-.8 * max(x, 0.));
    vec3 emit = core * (vec3(.18, .52, 2.6) + diamonds * vec3(7., 3.3, 1.8));
    return Medium(vec3(.4 * core), vec3(0), emit, 0.);
}
Lamp sourceAt(vec3 p, int j) {
    return distant(vec3(0, 1, 0), vec3(0));
}
