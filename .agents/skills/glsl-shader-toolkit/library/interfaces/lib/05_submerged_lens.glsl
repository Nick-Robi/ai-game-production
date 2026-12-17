// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-05-submerged-lens
// Submerged Lens
const vec3 cameraSetup = vec3(0.71, 3.30, 1.66); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.64;
const vec3 liquidAbsorption = vec3(0.033, 0.022, 0.009);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    Vessel v = cup(p, .78, 0., 1.42, .041, .082);
    Media m = filled(v, p, 1.18, .023);
    vec3 q = p - vec3(0., .65, .02);
    q.yz = mat2(.96, .28, -.28, .96) * q.yz;
    m.field.z = max(length(q - vec3(0, 0, .53)) - .72, length(q + vec3(0, 0, .53)) - .72);
    // A ground cylindrical edge truncates the two optical surfaces.
    m.field.z = max(m.field.z, length(q.xy) - .435);
    return m;
}
