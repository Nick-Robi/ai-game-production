// Credits: https://github.com/gokayfem/glsl-studies/blob/main/credit.md#shader-volumes-lib-10-eclipse-shadow
// Eclipse Shadow
const float anisotropy = 0.46;
const vec3 albedo = vec3(0.88, 0.86, 0.98), ambient = vec3(0.075, 0.07, 0.11);
const vec3 skyLow = vec3(.009,.012,.020), skyHigh = vec3(.021,.027,.048);
float density(vec3 p) {
    // A veil in the plane of the shadow makes the penumbra visible in projection.
    float z = .06 + .13 * (p.x + .46);
    float veil = gaussianProfile((p.z - z) / .22);
    return .012 + veil * (.47 + .18 * billow(3.2 * p));
}
#define VOLUME_BLOCKER
float blockerT(vec3 o, vec3 d) {
    vec3 v = o - vec3(-.46, .37, .06);
    float b = dot(v, d), h = b * b - dot(v, v) + .28 * .28;
    if (h <= 0.)
        return 1.e4;
    float t = -b - sqrt(h);
    return t > .0001 ? t : 1.e4;
}
Lamp lighting(vec3 p) {
    vec3 l = normalize(vec3(-.91, .43 + .09 * sin(.55 * uTime), -.12));
    vec3 offset = vec3(-.46, .37, .06) - p;
    float distanceToCenter = max(length(offset), .0001);
    float separation = acos(clamp(dot(offset / distanceToCenter, l), -1., 1.));
    float radius = asin(clamp(.28 / distanceToCenter, 0., 1.));
    // Smooth penumbra for a sun with an apparent radius of 0.035 radians.
    float sunlight = smoothstep(radius - .035, radius + .035, separation);
    return distant(l, vec3(27., 24., 20.) * sunlight);
}
vec3 domainExtent() {
    return vec3(3.8, 1.85, 2.6);
}
