// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-07-dye-cuvette
// Dye Cuvette
const vec3 cameraSetup = vec3(0.78, 3.48, 1.77); // target height, focal length, eye height
const float liquidIOR = 1.337, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.16, 2.6, 1.04);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    vec3 q = p - vec3(0., .76, 0.);
    float outer = roundBox(q, vec3(.67, .755, .29), .035);
    float inner = roundBox(q - vec3(0., .15, 0.), vec3(.615, .80, .24), .020);
    // Two polished front corners have flat bevels.
    outer = max(outer, (abs(q.x) + abs(q.z) - .895) * .70710678);
    float wallGap = min(.615 - abs(p.x), .24 - abs(p.z));
    return filled(Vessel(max(outer, -inner), inner, wallGap), p, 1.20, .033);
}
