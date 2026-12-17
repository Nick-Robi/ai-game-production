// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-06-slatted-window
// Slatted Window
const float anisotropy = 0.21;
const vec3 albedo = vec3(0.91, 0.87, 0.79), ambient = vec3(0.026, 0.03, 0.044);
const vec3 skyLow = vec3(0.01248, 0.0144, 0.02112), skyHigh = vec3(0.0208, 0.024, 0.0352);
float density(vec3 p) {
    return .11 + .50 * billow(p * 2.1) +
           .33 * gaussianProfile((p.y + .32 + .25 * sin(2. * p.z + .24 * uTime)) / .16);
}
Lamp lighting(vec3 p) {
    vec3 l = normalize(vec3(-.72, 1., -.30));
    vec2 q = p.xz + l.xz * (1.4 - p.y) / l.y;
    float slat = abs(fract((q.x + .1 * sin(uTime * .4)) / .34) - .5);
    float window =
        (1. - smoothstep(.80, .86, abs(q.x + .75))) * (1. - smoothstep(.68, .74, abs(q.y + .25)));
    return distant(l,
                   float(p.y < 1.45) * vec3(17., 11., 6.8) * window * smoothstep(.22, .31, slat));
}

vec3 domainExtent() {
    return vec3(3.8, 1.85, 2.6);
}
