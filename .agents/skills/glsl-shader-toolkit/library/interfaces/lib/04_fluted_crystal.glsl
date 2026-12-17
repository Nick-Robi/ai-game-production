// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-04-fluted-crystal
// Fluted Crystal
const vec3 cameraSetup = vec3(0.76, 3.41, 1.89); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.052, 0.015, 0.018);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    float a = atan(p.z, p.x + .000001);
    float termination = smoothstep(.07, .34, p.y) * (1. - smoothstep(1.21, 1.46, p.y));
    float flute = .049 * termination * cos(14. * a + .46 * smoothstep(.23, 1.25, p.y));
    Vessel v = cup(p, .57, .12, 1.48, .097, .21);
    float outer = shellBand(p, .57 + flute, .12, .005, 1.48, .024);
    v.glass = max(outer * .62, -v.cavity);
    return filled(v, p, .94, .032);
}
