// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-20-second-scatter-cloud
// A bounded second scattering event carries light into the shaded side of a two-lobed cloud.
#define SECOND_ORDER
const int sourceCount = 1;
const vec3 skyLow = vec3(.018, .022, .034), skyHigh = vec3(.035, .049, .072),
           floorTint = vec3(.14, .13, .12);
vec3 domainExtent() {
    return vec3(1.93, 1.37, 1.42);
}
Medium optics(vec3 p) {
    float a = length((p - vec3(-.37, -.03, .04)) / vec3(.83, .53, .62));
    float b = length((p - vec3(.38, .15, -.08)) / vec3(.68, .69, .60));
    float anvil = length((p - vec3(.69, .41, -.09)) / vec3(.56, .23, .39));
    b = min(b, anvil);
    float n =
        3. * (1. - smoothstep(.63, 1.20,
                              min(a, b) + .61 * (billow(4.4 * p + vec3(.06 * uTime, 0, 0)) - .5)));
    return Medium(vec3(n), vec3(.98, .96, .92) * n, vec3(0.), .12);
}
Lamp sourceAt(vec3 p, int j) {
    return distant(vec3(.74, .44, -.67), vec3(12., 10., 8.));
}
