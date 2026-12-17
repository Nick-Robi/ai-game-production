// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-10-dispersive-prism
// Dispersive Prism
const vec3 cameraSetup = vec3(0.67, 3.40, 1.70); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.01, 0.01, 0.01);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = true;
Media regions(vec3 p) {
    vec2 q = p.xy - vec2(0., .51);
    float triangle =
        max(-q.y - .50, max(.8660254 * q.x + .5 * q.y, -.8660254 * q.x + .5 * q.y) - .50);
    // Offset and round the intersection to expose the polished edge highlights.
    float glass = capped(vec2(triangle + .021, abs(p.z) - .449)) - .021;
    return Media(vec3(glass, miss, miss));
}
