// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-interfaces-lib-09-pendant-drop
// Pendant Drop
const vec3 cameraSetup = vec3(0.99, 3.15, 1.60); // target height, focal length, eye height
const float liquidIOR = 1.333, inclusionIOR = 1.0;
const vec3 liquidAbsorption = vec3(0.06, 0.011, 0.006);
const vec3 inclusionAbsorption = vec3(0.);
const bool dispersive = false;
Media regions(vec3 p) {
    vec3 q = p - vec3(0., .80, 0.);
    float radius = .43 - .20 * q.y;
    float bulb = (length(vec3(q.x, q.y * .77, q.z)) - radius) * .76;
    float neck = shellBand(p, .082, 0., 1.12, 1.60, .03);
    float blend = max(.15 - abs(neck - bulb), 0.);
    float water = min(neck, bulb) - blend * blend / .60;
    float tube = cylinder(p, .15, 1.46, 1.90);
    float bore = cylinder(p, .092, 1.44, 2.);
    float bead = length(vec2(length(p.xz) - .132, p.y - 1.48)) - .026;
    float glass = max(min(tube, bead), -bore);
    return Media(vec3(glass, max(water, -glass), miss));
}
