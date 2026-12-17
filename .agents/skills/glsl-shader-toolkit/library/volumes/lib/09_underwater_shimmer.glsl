// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-09-underwater-shimmer
// Underwater Shimmer
const float anisotropy = 0.54;
const vec3 albedo = vec3(0.39, 0.87, 0.96), ambient = vec3(0.035, 0.14, 0.18);
const vec3 skyLow = vec3(0.0168, 0.0672, 0.0864), skyHigh = vec3(0.028, 0.112, 0.144);
float density(vec3 p) {
    return .29 + .16 * grain(p * 3.);
}
Lamp lighting(vec3 p) {
    vec3 l = normalize(vec3(.25, 1., -.18));
    vec2 q = p.xz + l.xz * (1.45 - p.y) / l.y;
    float wave = sin(7. * q.x + 2. * sin(4. * q.y + uTime * .4)) + cos(6. * q.y + .6 * uTime);
    float secondary = sin(4.9 * q.y - 2.1 * q.x + .29 * uTime) + .66 * cos(6. * q.x - .23 * uTime);
    float filament = .83 * exp(-17. * wave * wave) + .31 * exp(-23. * secondary * secondary);
    return distant(l, float(p.y < 1.45) * vec3(2., 10., 13.) * (.12 + 2.4 * filament));
}

vec3 domainExtent() {
    return vec3(3.8, 1.85, 2.6);
}
