// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-15-twilight-limb
// A curved atmospheric shell with wavelength-dependent extinction, in-scatter and planetary shadow.
#define RAYLEIGH_PHASE
const vec3 planetCenter = vec3(0., -3.46, 0.);
const float planetRadius = 3.26;
const int sourceCount = 1;
const vec3 skyLow = vec3(.0012, .0021, .006), skyHigh = vec3(.003, .006, .014),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float height = length(p - planetCenter) - planetRadius;
    float gas = exp(-max(0., height) * 5.7) * smoothstep(-.035, .005, height);
    vec3 k = vec3(.70, 1.45, 3.4) * gas;
    return Medium(k, .98 * k, vec3(0), 0.);
}
Lamp sourceAt(vec3 p, int j) {
    vec3 l = normalize(vec3(-1., .055 + .08 * sin(.35 * uTime), -.10));
    vec3 q = p - planetCenter;
    float t = max(0., -dot(q, l));
    float vis = smoothstep(3.24, 3.28, length(q + t * l));
    return distant(l, vec3(21., 16., 11.) * vis);
}
