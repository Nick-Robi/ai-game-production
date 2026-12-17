// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-02-self-shadowed-plume
// Self Shadowed Plume
const float anisotropy = 0.32;
const vec3 albedo = vec3(0.75, 0.7, 0.66), ambient = vec3(0.09, 0.1, 0.13);
const vec3 skyLow = vec3(0.0432, 0.048, 0.0624), skyHigh = vec3(0.072, 0.08, 0.104);
float density(vec3 p) {
    float h = clamp((p.y + .98) / 2.1, 0., 1.);
    vec2 axis = vec2(.42 * sin(h * 5. - .3) + .27 * h, .17 * cos(h * 7.));
    float width = .08 + .50 * h;
    vec2 section = (p.xz - axis) / width;
    float roll = 1.9 * sin(8. * h - .44 * uTime);
    section += .20 * h * vec2(sin(3. * section.y + roll), cos(3. * section.x - roll));
    float dist = length(section);
    return (1. - smoothstep(.83, 1., h)) * 6.2 *
           smoothstep(-.12, .36,
                      1. - dist + 1.5 * (billow(p * 4. - vec3(0, .29 * uTime, 0)) - .5)) *
           (1. - .46 * h);
}
Lamp lighting(vec3 p) {
    return distant(vec3(-1., .7, -.45), vec3(13., 9., 5.8));
}

vec3 domainExtent() {
    return vec3(1.8, 1.32, 1.25);
}
