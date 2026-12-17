// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-02-oil-over-water
// Oil Over Water
const vec3 cameraSetup = vec3(0.94, 3.17, 1.88); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.468;
const vec3 liquidAbsorption = vec3(0.015, 0.004, 0.002);
const vec3 inclusionAbsorption = vec3(.06, .30, 1.65);
const bool dispersive = false;
Media regions(vec3 p) {
    Vessel v = cup(p, .49, .02, 1.84, .045, .105);
    float heel = length(vec2(length(p.xz) - .47, p.y - .043)) - .038;
    v.glass = min(v.glass, heel);
    Media m = filled(v, p, .85, .022);
    float lower = wetSurface(p.y, .85, v.wallGap, .022, .055);
    m.field.z = max(v.cavity, max(-lower, wetSurface(p.y, 1.38, v.wallGap, .034, .055)));
    return m;
}
