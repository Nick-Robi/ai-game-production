// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-03-moving-oculus
// Moving Oculus
const float anisotropy = 0.24;
const vec3 albedo = vec3(0.96, 0.91, 0.84), ambient = vec3(0.025, 0.033, 0.05);
const vec3 skyLow = vec3(0.012, 0.01584, 0.024), skyHigh = vec3(0.02, 0.0264, 0.04);
float density(vec3 p) {
    float veil = gaussianProfile((p.y + .18 + .26 * sin(2.6 * p.x + .23 * uTime)) / .21);
    return .12 + .22 * billow(3. * p) + .75 * veil;
}
Lamp lighting(vec3 p) {
    vec3 l = normalize(vec3(.52 + .35 * sin(.6 * uTime), 1., -.36));
    vec2 aperture = p.xz + l.xz * (1.5 - p.y) / l.y;
    float opening = 1. - smoothstep(.38, .46, length(aperture - vec2(.48, -.34)));
    return distant(l, float(p.y < 1.45) * vec3(15., 11., 6.) * opening);
}

vec3 domainExtent() {
    return vec3(3.8, 1.85, 2.6);
}
