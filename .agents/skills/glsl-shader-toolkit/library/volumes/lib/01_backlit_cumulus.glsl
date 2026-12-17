// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-01-backlit-cumulus
// Backlit Cumulus
const float anisotropy = 0.64;
const vec3 albedo = vec3(0.99, 0.98, 0.96), ambient = vec3(0.29, 0.4, 0.55);
const vec3 skyLow = vec3(0.1392, 0.192, 0.264), skyHigh = vec3(0.232, 0.32, 0.44);
float density(vec3 p) {
    float e = 1. - length((p - vec3(-.1, .04, 0.)) / vec3(1.38, .67, .80));
    float tower = 1. - length((p - vec3(.37, .34, -.02)) / vec3(.58, .51, .60));
    float cauliflower = 1. - length((p - vec3(-.64, .18, .13)) / vec3(.46, .43, .51));
    e = max(max(e, tower + .08), cauliflower);
    p.xz += .13 * sin(3.6 * p.yz + vec2(.22 * uTime, .6));
    float lobes = billow(p * 3.8 + vec3(.07 * uTime, 0, 0));
    return 5.1 * smoothstep(-.24, .16, e + (lobes - .5) * 1.65);
}
Lamp lighting(vec3 p) {
    return distant(vec3(-.30, .28, -1.), vec3(14., 10.4, 7.8));
}

vec3 domainExtent() {
    return vec3(1.8, 1.32, 1.25);
}
