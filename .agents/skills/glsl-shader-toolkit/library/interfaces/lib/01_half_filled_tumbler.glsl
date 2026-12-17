// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-01-half-filled-tumbler
// Half Filled Tumbler
const vec3 cameraSetup = vec3(0.82, 3.37, 1.92); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.012, 0.004, 0.002);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    Vessel v = cup(p, .67, .073, 1.57, .056, .13);
    v.glass = min(v.glass, length(vec2(length(p.xz) - .773, p.y - 1.55)) - .024);
    return filled(v, p, .79, .045);
}
