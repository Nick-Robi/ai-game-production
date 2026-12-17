// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-03-entrained-bubbles
// Entrained Bubbles
const vec3 cameraSetup = vec3(0.84, 3.38, 1.90); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.16, 0.045, 0.018);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    Vessel v = cup(p, .60, .025, 1.64, .045, .11);
    Media m = filled(v, p, 1.33, .033);
    vec3 q = p - vec3(-.14, .71, .11);
    float a = length(q) - .235, b = length(p - vec3(.21, 1.01, -.05)) - .105;
    // Small satellite bubbles trail the largest inclusion.
    a = min(a, length((p - vec3(-.29, 1.03, .08)) * vec3(1., 1.12, 1.)) / 1.12 - .045);
    b = min(b, length(p - vec3(-.23, 1.16, .07)) - .027);
    m.field.z = min(min(a, b), length(p - vec3(.25, .42, .18)) - .062);
    return m;
}
