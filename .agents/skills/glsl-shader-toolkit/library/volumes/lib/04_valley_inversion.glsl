// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-04-valley-inversion
// Valley Inversion
const float anisotropy = 0.57;
const vec3 albedo = vec3(0.97, 0.93, 0.89), ambient = vec3(0.18, 0.22, 0.33);
const vec3 skyLow = vec3(0.0864, 0.1056, 0.1584), skyHigh = vec3(0.144, 0.176, 0.264);
float density(vec3 p) {
    float top = -.43 + .13 * sin(2.2 * p.x) + .23 * (billow(p * 2. + vec3(.08 * uTime, 0, 0)) - .5);
    float channel = p.x + .58 * sin(1.65 * p.z + .12 * uTime);
    top -= .22 * gaussianProfile(channel / .42);
    return 3.2 * (.68 + .32 * sin(2.4 * p.z + 1.7 * p.x)) * exp(-2.6 * abs(p.y - top)) *
           (1. - smoothstep(top - .08, top + .12, p.y));
}
Lamp lighting(vec3 p) {
    return distant(vec3(.87, .19, -.8), vec3(13., 7., 4.));
}

vec3 domainExtent() {
    return vec3(3.8, 1.85, 2.6);
}
