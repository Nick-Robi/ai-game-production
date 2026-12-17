// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-05-vortex-ring
// Vortex Ring
const float anisotropy = 0.45;
const vec3 albedo = vec3(0.8, 0.93, 0.99), ambient = vec3(0.08, 0.13, 0.19);
const vec3 skyLow = vec3(0.0384, 0.0624, 0.0912), skyHigh = vec3(0.064, 0.104, 0.152);
float density(vec3 p) {
    vec3 q = p;
    q.y -= .20 * q.x;
    float angle = atan(q.y, q.x + .00001);
    vec2 section = vec2(length(q.xy) - .63, q.z);
    section -= .055 * vec2(cos(6. * angle + .38 * uTime), sin(6. * angle + .38 * uTime));
    float torus =
        min(length(section), .11 + length(section - .14 * vec2(cos(4. * angle), sin(4. * angle))));
    return 5. * (1. - smoothstep(.07, .30,
                                 torus + .20 * (billow(6. * p + vec3(0, 0, .2 * uTime)) - .5)));
}
Lamp lighting(vec3 p) {
    return distant(vec3(-.9, .55, -.5), vec3(9., 12., 15.));
}

vec3 domainExtent() {
    return vec3(1.8, 1.32, 1.25);
}
