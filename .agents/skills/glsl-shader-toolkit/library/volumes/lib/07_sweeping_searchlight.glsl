// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-07-sweeping-searchlight
// Sweeping Searchlight
const float anisotropy = 0.32;
const vec3 albedo = vec3(0.83, 0.92, 0.98), ambient = vec3(0.022, 0.03, 0.045);
const vec3 skyLow = vec3(0.01056, 0.0144, 0.0216), skyHigh = vec3(0.0176, 0.024, 0.036);
float density(vec3 p) {
    return .31 + .32 * billow(p * 3. + vec3(.08 * uTime, 0, 0));
}
Lamp lighting(vec3 p) {
    vec3 lamp = vec3(-1.25, .79, .15), v = lamp - p;
    float r = max(length(v), .001);
    vec3 aim = normalize(vec3(1., -.40 + .20 * sin(uTime * .7), -.13));
    float alignment = dot(-v / r, aim);
    float cone = .24 * smoothstep(.945, .976, alignment) + .76 * smoothstep(.983, .997, alignment);
    return Lamp(v / r, r, vec3(45., 51., 61.) * cone / (.22 + r * r));
}

vec3 domainExtent() {
    return vec3(3.8, 1.85, 2.6);
}
