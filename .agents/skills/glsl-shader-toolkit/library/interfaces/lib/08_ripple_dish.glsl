// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-08-ripple-dish
// Ripple Dish
const vec3 cameraSetup = vec3(0.37, 3.62, 2.96); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.045, 0.013, 0.006);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    Vessel v = cup(p, .90, .14, .60, .048, .085);
    float r = length(p.xz - vec2(-.25, .12));
    float edge = smoothstep(.0, .18, v.wallGap);
    float wave = .045 * edge * cos(18. * r - 2. * uTime) * exp(-1.5 * r);
    float second = length(p.xz - vec2(.36, -.19));
    wave += .013 * edge * cos(23. * second - 2.7 * uTime) * exp(-2. * second);
    Media m = filled(v, p, .39 + wave, .026);
    m.field.y *= .65;
    return m;
}
